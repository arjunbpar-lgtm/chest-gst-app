"""Service module responsible for validating GST calculations for sales and purchase data.

This module provides the GSTValidator class with utility functions to:
- Calculate GST amount from taxable value and GST rate
- Calculate total GST from CGST and SGST
- Validate GST difference within tolerance
- Validate that CGST and SGST rates are equal

No Excel reading, XML generation, or file writing is included.
"""

from __future__ import annotations


class GSTValidationError(Exception):
    """Custom exception for GST validation errors."""

    pass


class GSTValidator:
    """Utility class for GST validation logic."""

    @staticmethod
    def calculate_tax_amount(taxable_value: float, gst_rate: float) -> float:
        """
        Calculate GST amount from taxable value and GST rate.

        GST amount = taxable_value * gst_rate / 100

        Parameters
        ----------
        taxable_value: float
            The taxable value.
        gst_rate: float
            The GST rate (as a percentage, e.g., 18 for 18%).

        Returns
        -------
        float
            The calculated GST amount.
        """
        return taxable_value * gst_rate / 100.0

    @staticmethod
    def calculate_total_gst(cgst: float, sgst: float) -> float:
        """
        Calculate total GST from CGST and SGST.

        Parameters
        ----------
        cgst: float
            The CGST amount.
        sgst: float
            The SGST amount.

        Returns
        -------
        float
            The total GST (CGST + SGST).
        """
        return cgst + sgst

    @staticmethod
    def validate_gst_difference(
        expected_tax: float, actual_tax: float, tolerance: float = 10.0
    ) -> bool:
        """
        Validate that the difference between expected and actual GST is within tolerance.

        Parameters
        ----------
        expected_tax: float
            The expected GST amount.
        actual_tax: float
            The actual GST amount.
        tolerance: float, optional
            The tolerance within which the difference is acceptable (default 10.0).

        Returns
        -------
        bool
            True if the difference is within tolerance.

        Raises
        ------
        GSTValidationError
            If the difference exceeds the tolerance.
        """
        difference = abs(expected_tax - actual_tax)
        if difference <= tolerance:
            return True
        raise GSTValidationError(
            f"GST validation failed: expected {expected_tax}, got {actual_tax}, "
            f"difference {difference} exceeds tolerance {tolerance}"
        )

    @staticmethod
    def validate_gst_rate(cgst_rate: float, sgst_rate: float) -> float:
        """
        Validate that CGST and SGST rates are equal and return total GST rate.

        Parameters
        ----------
        cgst_rate: float
            The CGST rate (as a percentage).
        sgst_rate: float
            The SGST rate (as a percentage).

        Returns
        -------
        float
            The total GST rate (CGST + SGST).

        Raises
        ------
        GSTValidationError
            If CGST and SGST rates are not equal.
        """
        if cgst_rate != sgst_rate:
            raise GSTValidationError(
                f"GST rate mismatch: CGST rate {cgst_rate} != SGST rate {sgst_rate}"
            )
        return cgst_rate + sgst_rate